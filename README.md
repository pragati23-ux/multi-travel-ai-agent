# Multi-Agent AI Travel Planner

A full-stack Python travel planner using FastAPI, LangGraph, Pydantic, SQLAlchemy and Streamlit. It generates structured, day-wise travel itineraries with mock data by default, optional OpenAI summaries and a deterministic budget validator.

## Architecture

```mermaid
flowchart TD
    UI[Streamlit Frontend] -->|POST JSON| API[FastAPI]
    API --> ORCH[Orchestrator]
    ORCH --> GRAPH[LangGraph StateGraph]
    GRAPH --> FLIGHT[Flight Agent]
    GRAPH --> HOTEL[Accommodation Agent]
    GRAPH --> ACTIVITY[Activity Agent]
    FLIGHT --> BUDGET[Budget Agent]
    HOTEL --> BUDGET
    ACTIVITY --> BUDGET
    BUDGET --> ITINERARY[Itinerary Agent]
    ITINERARY --> DB[(SQLite / PostgreSQL)]
    DB --> API
    API --> UI
```

```mermaid
sequenceDiagram
    participant User
    participant Streamlit
    participant FastAPI
    participant LangGraph
    participant Agents
    participant Database

    User->>Streamlit: Submit travel preferences
    Streamlit->>FastAPI: POST /plan-trip
    FastAPI->>FastAPI: Validate Pydantic schema
    FastAPI->>LangGraph: Invoke shared state
    LangGraph->>Agents: Run flight, hotel and activity agents
    Agents->>LangGraph: Merge results
    LangGraph->>Agents: Run deterministic budget agent
    Agents->>LangGraph: Run itinerary generator
    LangGraph->>Database: Persist JSON itinerary
    LangGraph-->>FastAPI: Return final response
    FastAPI-->>Streamlit: HTTP 200 JSON
```

## Features

- Pydantic validation for travel dates, travelers and budgets.
- LangGraph workflow with parallel search-agent branches.
- Mock travel data by default, clearly labeled as mock or estimated.
- Optional OpenAI summary generation.
- Decimal-based deterministic budget calculations.
- SQLite local persistence and PostgreSQL-compatible SQLAlchemy configuration.
- FastAPI Swagger documentation.
- Streamlit interface for trip planning.
- Docker and Docker Compose support.
- Unit, workflow and API tests.

## Project Structure

```text
app/
  api/routes.py
  agents/
  database/
  graph/
  schemas/
  services/
  config.py
  main.py
frontend/app.py
tests/
docs/
.env.example
requirements.txt
Dockerfile
docker-compose.yml
```

## Run Locally

Dependencies are installed in the project virtual environment.

Start the backend:

```powershell
& '.\run_backend.ps1'
```

Open FastAPI docs at `http://127.0.0.1:8000/docs`.

Start Streamlit in a second terminal:

```powershell
& '.\run_frontend.ps1'
```

Open the UI at `http://127.0.0.1:8501`.

## Configuration

Copy `.env.example` to `.env` for custom settings. API keys are optional:

- `OPENAI_API_KEY`: enables generated summary text.
- `TRAVEL_API_PROVIDER`: `mock` (default) or `amadeus`.
- `AMADEUS_CLIENT_ID` and `AMADEUS_CLIENT_SECRET`: Amadeus Self-Service API credentials. For backwards compatibility, if these are unset the adapter treats `FLIGHT_API_KEY` as the client ID and `HOTEL_API_KEY` as the client secret.
- `AMADEUS_BASE_URL`: Amadeus API base URL; defaults to the sandbox (`https://test.api.amadeus.com`). For real fares and availability, set `https://api.amadeus.com` and use production credentials.
- `DATABASE_URL`: SQLite locally or PostgreSQL in production.

With `TRAVEL_API_PROVIDER=mock`, the app uses clearly labeled sample data. With Amadeus selected, missing credentials, provider errors, or timeouts produce failed agent statuses and no mock flight or hotel results. Budget notes explain when provider prices were excluded. Hotel availability means an offer was returned at search time and must be rechecked before booking.

PostgreSQL example:

```text
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/travel_planner
```

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Health and database mode |
| POST | `/plan-trip` | Generate and save itinerary |
| GET | `/itineraries` | List recent itineraries |
| GET | `/itineraries/{trip_id}` | Retrieve saved itinerary |

## Tests

```powershell
& '.\.venv\Scripts\python.exe' -m pytest -v
```

## Docker

```powershell
docker compose up --build
```

## Security and Production Notes

Keep credentials in environment variables or a secret manager. Add provider retries, timeouts, Redis caching, PostgreSQL migrations, request limits and HTTPS before production use.
