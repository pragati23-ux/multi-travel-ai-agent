from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs

import httpx
import pytest

from app.config import Settings
from app.services.travel_adapters import (
    AmadeusClient,
    TravelDataAdapter,
    TravelProviderAuthenticationError,
    TravelProviderError,
)

START_DATE = date(2026, 12, 20)
END_DATE = date(2026, 12, 23)


def amadeus_settings(**overrides: str) -> Settings:
    values = {
        "travel_api_provider": "amadeus",
        "amadeus_client_id": "test-client-id",
        "amadeus_client_secret": "test-client-secret",
        **overrides,
    }
    return Settings(_env_file=None, **values)


def json_response(data: dict, status_code: int = 200) -> httpx.Response:
    return httpx.Response(status_code, json=data)


def city_search_response(code: str) -> dict:
    return {"data": [{"subType": "CITY", "iataCode": code}]}


@pytest.mark.asyncio
async def test_amadeus_flight_search_resolves_cities_and_maps_offer():
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.path == "/v1/security/oauth2/token":
            body = parse_qs(request.content.decode())
            assert body["grant_type"] == ["client_credentials"]
            return json_response({"access_token": "test-token"})
        if request.url.path == "/v1/reference-data/locations":
            code = "DEL" if request.url.params["keyword"] == "Delhi" else "JAI"
            return json_response(city_search_response(code))
        if request.url.path == "/v2/shopping/flight-offers":
            assert request.headers["Authorization"] == "Bearer test-token"
            assert request.url.params["originLocationCode"] == "DEL"
            assert request.url.params["destinationLocationCode"] == "JAI"
            assert request.url.params["departureDate"] == START_DATE.isoformat()
            assert request.url.params["returnDate"] == END_DATE.isoformat()
            assert request.url.params["adults"] == "2"
            assert request.url.params["currencyCode"] == "INR"
            return json_response({
                "data": [{
                    "itineraries": [{
                        "duration": "PT4H10M",
                        "segments": [
                            {
                                "carrierCode": "AI",
                                "number": "101",
                                "departure": {"at": "2026-12-20T08:00:00"},
                                "arrival": {"at": "2026-12-20T09:30:00"},
                            },
                            {
                                "carrierCode": "AI",
                                "number": "205",
                                "departure": {"at": "2026-12-20T10:00:00"},
                                "arrival": {"at": "2026-12-20T12:10:00"},
                            },
                        ],
                    }],
                    "price": {"total": "12500.00", "currency": "INR"},
                }],
                "dictionaries": {"carriers": {"AI": "Air India"}},
            })
        raise AssertionError(f"Unexpected Amadeus request: {request.url.path}")

    adapter = TravelDataAdapter(
        amadeus_settings(),
        transport=httpx.MockTransport(handler),
    )

    flights = await adapter.search_flights(
        "Delhi", "Jaipur", START_DATE, END_DATE, 2, "INR"
    )

    assert len(flights) == 1
    assert flights[0].provider == "Amadeus"
    assert flights[0].source_type == "sandbox"
    assert flights[0].airline == "Air India"
    assert flights[0].flight_number == "AI101 / AI205"
    assert flights[0].departure_time == "2026-12-20T08:00:00"
    assert flights[0].arrival_time == "2026-12-20T12:10:00"
    assert flights[0].duration == "4h 10m"
    assert flights[0].stops == 1
    assert flights[0].price == Decimal("12500.00")
    assert len(seen_requests) == 4


@pytest.mark.asyncio
async def test_amadeus_hotel_search_maps_rate_rating_and_availability():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/security/oauth2/token":
            return json_response({"access_token": "test-token"})
        if request.url.path == "/v1/reference-data/locations":
            return json_response(city_search_response("JAI"))
        if request.url.path == "/v1/reference-data/locations/hotels/by-city":
            assert request.url.params["cityCode"] == "JAI"
            return json_response({"data": [{"hotelId": "HOTEL001"}]})
        if request.url.path == "/v3/shopping/hotel-offers":
            assert request.url.params["hotelIds"] == "HOTEL001"
            assert request.url.params["checkInDate"] == START_DATE.isoformat()
            assert request.url.params["checkOutDate"] == END_DATE.isoformat()
            assert request.url.params["adults"] == "2"
            return json_response({
                "data": [{
                    "hotel": {
                        "name": "Example Hotel",
                        "rating": "4",
                        "address": {
                            "lines": ["12 Test Road"],
                            "cityName": "Jaipur",
                            "countryCode": "IN",
                        },
                        "amenities": ["WIFI", "POOL"],
                    },
                    "offers": [{"price": {"total": "9000.00", "currency": "INR"}}],
                }]
            })
        raise AssertionError(f"Unexpected Amadeus request: {request.url.path}")

    adapter = TravelDataAdapter(
        amadeus_settings(),
        transport=httpx.MockTransport(handler),
    )

    hotels = await adapter.search_accommodations(
        "Jaipur", START_DATE, END_DATE, 2, "hotel", "INR"
    )

    assert len(hotels) == 1
    assert hotels[0].name == "Example Hotel"
    assert hotels[0].location == "12 Test Road, Jaipur, IN"
    assert hotels[0].rating == 4
    assert hotels[0].price_per_night == Decimal("3000.00")
    assert hotels[0].currency == "INR"
    assert hotels[0].facilities == ["WIFI", "POOL"]
    assert hotels[0].availability == "available_at_search"
    assert hotels[0].source_type == "sandbox"


def test_amadeus_hotel_search_keeps_missing_rating_unknown():
    hotel = {
        "hotel": {
            "name": "Unrated Hotel",
            "address": {"cityName": "Jaipur"},
        },
        "offers": [{"price": {"total": "3000", "currency": "INR"}}],
    }

    mapped = AmadeusClient._accommodation_option(hotel, 1)

    assert mapped.rating is None
    assert mapped.name == "Unrated Hotel"


@pytest.mark.asyncio
async def test_amadeus_empty_search_results_are_empty_not_mock_data():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/security/oauth2/token":
            return json_response({"access_token": "test-token"})
        if request.url.path == "/v1/reference-data/locations":
            return json_response(city_search_response("DEL"))
        if request.url.path == "/v2/shopping/flight-offers":
            return json_response({"data": []})
        raise AssertionError(f"Unexpected Amadeus request: {request.url.path}")

    adapter = TravelDataAdapter(
        amadeus_settings(),
        transport=httpx.MockTransport(handler),
    )

    flights = await adapter.search_flights(
        "DEL", "JAI", START_DATE, END_DATE, 1, "INR"
    )

    assert flights == []


@pytest.mark.asyncio
async def test_amadeus_authentication_error_is_reported():
    def handler(_request: httpx.Request) -> httpx.Response:
        assert _request.url.path == "/v1/security/oauth2/token"
        return json_response(
            {"errors": [{"title": "Invalid client credentials"}]},
            status_code=401,
        )

    adapter = TravelDataAdapter(
        amadeus_settings(),
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(TravelProviderAuthenticationError, match="HTTP 401"):
        await adapter.search_flights("DEL", "JAI", START_DATE, END_DATE, 1)


@pytest.mark.asyncio
async def test_amadeus_missing_credentials_fail_before_network_call():
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected request without credentials: {_request.url.path}")

    adapter = TravelDataAdapter(
        amadeus_settings(amadeus_client_id="", amadeus_client_secret=""),
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(TravelProviderAuthenticationError, match="missing"):
        await adapter.search_accommodations(
            "Jaipur", START_DATE, END_DATE, 1, "hotel"
        )


@pytest.mark.asyncio
async def test_amadeus_provider_failure_and_timeout_are_reported():
    def api_error(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/security/oauth2/token":
            return json_response({"access_token": "test-token"})
        if request.url.path == "/v2/shopping/flight-offers":
            return json_response({"errors": [{"title": "Quota exceeded"}]}, 429)
        return json_response(city_search_response("DEL"))

    adapter = TravelDataAdapter(
        amadeus_settings(),
        transport=httpx.MockTransport(api_error),
    )
    with pytest.raises(TravelProviderError, match="HTTP 429"):
        await adapter.search_flights("DEL", "JAI", START_DATE, END_DATE, 1)

    def timeout(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/security/oauth2/token":
            return json_response({"access_token": "test-token"})
        if request.url.path == "/v2/shopping/flight-offers":
            raise httpx.ReadTimeout("timeout", request=request)
        return json_response(city_search_response("DEL"))

    timeout_adapter = TravelDataAdapter(
        amadeus_settings(),
        transport=httpx.MockTransport(timeout),
    )
    with pytest.raises(TravelProviderError, match="timed out"):
        await timeout_adapter.search_flights("DEL", "JAI", START_DATE, END_DATE, 1)


@pytest.mark.asyncio
async def test_amadeus_hotel_search_without_hotels_returns_empty_list():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/security/oauth2/token":
            return json_response({"access_token": "test-token"})
        if request.url.path == "/v1/reference-data/locations":
            return json_response(city_search_response("JAI"))
        if request.url.path == "/v1/reference-data/locations/hotels/by-city":
            return json_response({"data": []})
        raise AssertionError(f"Unexpected Amadeus request: {request.url.path}")

    adapter = TravelDataAdapter(
        amadeus_settings(),
        transport=httpx.MockTransport(handler),
    )

    hotels = await adapter.search_accommodations(
        "Jaipur", START_DATE, END_DATE, 1, "hotel"
    )

    assert hotels == []


@pytest.mark.asyncio
async def test_mock_provider_stays_explicitly_labeled():
    adapter = TravelDataAdapter(Settings(_env_file=None, travel_api_provider="mock"))

    flights = await adapter.search_flights("Delhi", "Jaipur", START_DATE, END_DATE, 1)
    hotels = await adapter.search_accommodations(
        "Jaipur", START_DATE, END_DATE, 1, "hotel"
    )

    assert all(flight.source_type == "mock" for flight in flights)
    assert all(hotel.source_type == "mock" for hotel in hotels)
