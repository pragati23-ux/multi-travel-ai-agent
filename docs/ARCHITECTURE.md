# Architecture

## State Flow

FastAPI validates a `TripPreferences` object, and the orchestrator converts it into a typed LangGraph state. Flight, accommodation and activity nodes run in parallel and write separate state fields. A budget node joins their output and uses deterministic Python Decimal arithmetic. The itinerary node creates the final day-wise response.

## Failure Policy

Each agent catches provider errors and emits an empty result plus a `failed` status; a successful search with no offers is `completed` with zero results. The workflow continues, and the budget/itinerary identify costs omitted because results were unavailable. Amadeus failures never fall back to mock flight or hotel results. The stream reports node start and terminal states from LangGraph lifecycle events.

## Source Labels

- `mock`: local development fixture.
- `sandbox`: response from Amadeus' test API; not a real fare or availability result.
- `estimated`: deterministic planning estimate.
- `live`: result returned by an external provider's production API.

Mock adapters never claim to provide live availability.
Amadeus hotel availability means an offer was returned at search time; it must be rechecked before booking.

## Scaling

For production, run stateless FastAPI replicas behind a load balancer, PostgreSQL for persistence, Redis for provider caching and a queue for long-running planning requests. Apply API and provider rate limits at the adapter boundary.
