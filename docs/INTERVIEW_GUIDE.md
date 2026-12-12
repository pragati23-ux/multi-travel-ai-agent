# Interview Guide

## Core Questions

**1. Explain the project.**  
It validates travel preferences, runs LangGraph agents in parallel, calculates the budget deterministically, generates a day-wise itinerary and persists it.

**2. Why LangGraph?**  
It provides explicit nodes, edges, typed state and parallel branches, so agent execution is inspectable and testable.

**3. Why multiple agents?**  
Responsibilities and failure boundaries are isolated. Flight search, accommodation search, activities and arithmetic have different requirements.

**4. How do agents communicate?**  
They read and write one shared LangGraph state object. Pydantic schemas define the external data contracts.

**5. How are hallucinations controlled?**  
The system labels mock, sandbox and estimated data, validates provider responses and calculates totals in Python instead of asking the LLM to add costs.

**6. What happens if an agent fails?**  
It writes a failed status and empty or safe fallback data. Other branches continue and the final response records assumptions.

**7. How is parallel execution implemented?**  
Flight, accommodation and activity nodes are all connected from the graph START node, then join through the budget node.

**8. Why PostgreSQL?**  
It provides strong relational storage, transactions and structured summary columns. SQLite is used locally for zero-setup development.

**9. How is API security handled?**  
Secrets stay in `.env` or a secret manager. API credentials are not committed, and CORS is restricted to local frontend origins in this implementation.

**10. How would you scale it?**  
Use stateless FastAPI replicas, PostgreSQL, Redis caching, queue workers and provider-specific rate-limit controls.

## Follow-Up Answers

- **Retries:** Add bounded retries and exponential backoff around external HTTP calls.
- **Caching:** Cache route, date and traveler combinations for short periods.
- **Testing:** Mock adapters and LLM calls, then test schemas, budget arithmetic, graph joins and HTTP persistence separately.
- **Live providers:** The Amadeus adapter uses OAuth, location lookup, flight offers and hotel offers. Sandbox responses are labeled `sandbox`; production responses are labeled `live`.

## Resume Bullets

- Built a LangGraph multi-agent travel planner with parallel search agents and deterministic Decimal budget validation.
- Developed a FastAPI backend with Pydantic contracts, SQLAlchemy persistence and source-labeled mock/live adapter boundaries.
- Created a Streamlit interface and Docker setup for generating and reviewing personalized day-wise itineraries.
