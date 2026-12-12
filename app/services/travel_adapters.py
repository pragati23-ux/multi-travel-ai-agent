import re
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any, Literal

import httpx

from app.config import Settings, get_settings
from app.schemas.trip import AccommodationOption, FlightOption

_IATA_CODE = re.compile(r"^[A-Z]{3}$")
_MAX_ADULTS = 9


class TravelProviderError(RuntimeError):
    """A provider request could not return usable travel data."""


class TravelProviderAuthenticationError(TravelProviderError):
    """The provider rejected the configured credentials."""


class TravelDataAdapter:
    """Routes travel searches to the explicitly configured provider."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport

    async def search_flights(
        self,
        origin: str,
        destination: str,
        start_date: date,
        end_date: date,
        travelers: int,
        currency: str = "INR",
    ) -> list[FlightOption]:
        provider = self.settings.travel_api_provider.strip().lower()
        if provider == "amadeus":
            return await AmadeusClient(self.settings, self.transport).search_flights(
                origin, destination, start_date, end_date, travelers, currency
            )
        if provider == "mock":
            return self._mock_flights(travelers)
        raise TravelProviderError(f"Unsupported travel provider: {provider}")

    async def search_accommodations(
        self,
        destination: str,
        start_date: date,
        end_date: date,
        travelers: int,
        preference: str,
        currency: str = "INR",
    ) -> list[AccommodationOption]:
        provider = self.settings.travel_api_provider.strip().lower()
        if provider == "amadeus":
            return await AmadeusClient(self.settings, self.transport).search_accommodations(
                destination, start_date, end_date, travelers, currency
            )
        if provider == "mock":
            return self._mock_accommodations(destination, preference)
        raise TravelProviderError(f"Unsupported travel provider: {provider}")

    @staticmethod
    def _mock_flights(travelers: int) -> list[FlightOption]:
        base = Decimal("6500") if travelers <= 4 else Decimal("6200")
        return [
            FlightOption(
                provider="Mock Travel Data",
                airline="Reliable Air",
                flight_number="RA-101",
                departure_time="08:30",
                arrival_time="10:45",
                duration="2h 15m",
                price=base * travelers,
                currency="INR",
                source_type="mock",
                stops=0,
            ),
            FlightOption(
                provider="Mock Travel Data",
                airline="Value Wings",
                flight_number="VW-205",
                departure_time="14:20",
                arrival_time="18:10",
                duration="3h 50m",
                price=(base - Decimal("900")) * travelers,
                currency="INR",
                source_type="mock",
                stops=1,
            ),
        ]

    @staticmethod
    def _mock_accommodations(destination: str, preference: str) -> list[AccommodationOption]:
        nightly = Decimal("2400") if preference.lower() != "luxury" else Decimal("6200")
        return [
            AccommodationOption(
                name="Central Comfort Hotel",
                location=f"Central {destination}",
                rating=4.3,
                price_per_night=nightly,
                currency="INR",
                facilities=["Wi-Fi", "Breakfast", "Air conditioning"],
                source_type="mock",
            ),
            AccommodationOption(
                name="Traveler's Budget Inn",
                location=f"Near transit in {destination}",
                rating=4.0,
                price_per_night=nightly - Decimal("700"),
                currency="INR",
                facilities=["Wi-Fi", "Laundry", "24-hour reception"],
                source_type="mock",
            ),
        ]


class AmadeusClient:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.client_id = settings.amadeus_client_id or settings.flight_api_key
        self.client_secret = settings.amadeus_client_secret or settings.hotel_api_key
        self.base_url = settings.amadeus_base_url.rstrip("/")
        self.transport = transport
        self.source_type: Literal["sandbox", "live"] = (
            "sandbox" if "test.api.amadeus.com" in self.base_url else "live"
        )

    def _check_credentials(self) -> None:
        if not self.client_id or not self.client_secret:
            raise TravelProviderAuthenticationError(
                "Amadeus is selected but its client ID or client secret is missing. "
                "Set AMADEUS_CLIENT_ID and AMADEUS_CLIENT_SECRET."
            )

    async def _request_json(
        self,
        client: httpx.AsyncClient,
        method: str,
        path: str,
        *,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, str | int] | None = None,
        data: Mapping[str, str] | None = None,
        operation: str,
    ) -> dict[str, Any]:
        operation_label = "authentication request" if operation == "authentication" else operation
        try:
            response = await client.request(
                method,
                path,
                headers=headers,
                params=params,
                data=data,
            )
        except httpx.TimeoutException as exc:
            raise TravelProviderError(f"Amadeus {operation_label} timed out.") from exc
        except httpx.RequestError as exc:
            raise TravelProviderError(
                f"Amadeus {operation_label} failed because of a network error."
            ) from exc

        if response.status_code in {401, 403}:
            detail = self._error_detail(response)
            raise TravelProviderAuthenticationError(
                f"Amadeus authentication failed (HTTP {response.status_code})"
                + (f": {detail}" if detail else ".")
            )
        if response.is_error:
            detail = self._error_detail(response)
            message = f"Amadeus {operation} failed (HTTP {response.status_code})"
            raise TravelProviderError(message + (f": {detail}" if detail else "."))

        try:
            payload = response.json()
        except ValueError as exc:
            raise TravelProviderError(f"Amadeus {operation} returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise TravelProviderError(f"Amadeus {operation} returned an invalid response.")
        return payload

    @staticmethod
    def _error_detail(response: httpx.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            return ""
        errors = payload.get("errors", []) if isinstance(payload, dict) else []
        if not isinstance(errors, list) or not errors or not isinstance(errors[0], dict):
            return ""
        error = errors[0]
        detail = error.get("detail") or error.get("title") or error.get("code")
        return str(detail)[:240] if detail else ""

    async def _get_access_token(self, client: httpx.AsyncClient) -> str:
        self._check_credentials()
        payload = await self._request_json(
            client,
            "POST",
            "/v1/security/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            operation="authentication",
        )
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise TravelProviderAuthenticationError(
                "Amadeus authentication response did not contain an access token."
            )
        return token

    async def _resolve_city_code(
        self,
        client: httpx.AsyncClient,
        headers: Mapping[str, str],
        place: str,
    ) -> str:
        normalized = place.strip().upper()
        if _IATA_CODE.fullmatch(normalized) and place.strip() == normalized:
            return normalized

        payload = await self._request_json(
            client,
            "GET",
            "/v1/reference-data/locations",
            headers=headers,
            params={"subType": "CITY,AIRPORT", "keyword": place.strip(), "page[limit]": 10},
            operation="location search",
        )
        locations = payload.get("data", [])
        if not isinstance(locations, list):
            raise TravelProviderError("Amadeus location search returned an invalid result list.")
        if not locations:
            raise TravelProviderError(f"Amadeus could not find an airport or city for '{place}'.")

        city = next(
            (
                item for item in locations
                if isinstance(item, dict) and item.get("subType") == "CITY" and item.get("iataCode")
            ),
            None,
        )
        location = city or next(
            (
                item for item in locations
                if isinstance(item, dict) and item.get("iataCode")
            ),
            None,
        )
        if location is None:
            raise TravelProviderError(f"Amadeus returned no usable IATA code for '{place}'.")
        return str(location["iataCode"])

    async def search_flights(
        self,
        origin: str,
        destination: str,
        start_date: date,
        end_date: date,
        travelers: int,
        currency: str,
    ) -> list[FlightOption]:
        if travelers > _MAX_ADULTS:
            raise TravelProviderError(
                f"Amadeus flight search supports at most {_MAX_ADULTS} adult passengers per request."
            )
        async with httpx.AsyncClient(
            base_url=self.base_url,
            timeout=15.0,
            transport=self.transport,
        ) as client:
            token = await self._get_access_token(client)
            headers = {"Authorization": f"Bearer {token}"}
            origin_code, destination_code = await self._resolve_route(
                client, headers, origin, destination
            )
            params: dict[str, str | int] = {
                "originLocationCode": origin_code,
                "destinationLocationCode": destination_code,
                "departureDate": start_date.isoformat(),
                "adults": travelers,
                "currencyCode": currency,
                "max": 20,
            }
            if end_date > start_date:
                params["returnDate"] = end_date.isoformat()

            payload = await self._request_json(
                client,
                "GET",
                "/v2/shopping/flight-offers",
                headers=headers,
                params=params,
                operation="flight search",
            )
            offers = payload.get("data", [])
            if not isinstance(offers, list):
                raise TravelProviderError("Amadeus flight search returned an invalid result list.")
            carriers = payload.get("dictionaries", {}).get("carriers", {})
            if not isinstance(carriers, dict):
                carriers = {}
            return [
                self._flight_option(offer, carriers, self.source_type)
                for offer in offers
            ]

    async def _resolve_route(
        self,
        client: httpx.AsyncClient,
        headers: Mapping[str, str],
        origin: str,
        destination: str,
    ) -> tuple[str, str]:
        origin_code = await self._resolve_city_code(client, headers, origin)
        destination_code = await self._resolve_city_code(client, headers, destination)
        if origin_code == destination_code:
            raise TravelProviderError("Flight origin and destination resolve to the same IATA code.")
        return origin_code, destination_code

    @staticmethod
    def _format_duration(value: str) -> str:
        match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value)
        if not match:
            return value
        hours, minutes, seconds = (int(part or 0) for part in match.groups())
        if seconds and not minutes:
            minutes = 1
        return f"{hours}h {minutes}m" if hours else f"{minutes}m"

    @classmethod
    def _flight_option(
        cls,
        offer: Any,
        carriers: Mapping[str, Any],
        source_type: Literal["sandbox", "live"],
    ) -> FlightOption:
        try:
            itineraries = offer["itineraries"]
            outbound = itineraries[0]
            segments = outbound["segments"]
            first_segment = segments[0]
            last_segment = segments[-1]
            price = offer["price"]
            carrier_codes = list(dict.fromkeys(segment["carrierCode"] for segment in segments))
            flight_numbers = [
                f"{segment['carrierCode']}{segment['number']}" for segment in segments
            ]
            return FlightOption(
                provider="Amadeus",
                airline=" / ".join(str(carriers.get(code, code)) for code in carrier_codes),
                flight_number=" / ".join(flight_numbers),
                departure_time=first_segment["departure"]["at"],
                arrival_time=last_segment["arrival"]["at"],
                duration=cls._format_duration(outbound["duration"]),
                price=Decimal(str(price["total"])),
                currency=price["currency"],
                source_type=source_type,
                stops=max(0, len(segments) - 1),
            )
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            raise TravelProviderError("Amadeus returned an incomplete flight offer.") from exc

    async def search_accommodations(
        self,
        destination: str,
        start_date: date,
        end_date: date,
        travelers: int,
        currency: str,
    ) -> list[AccommodationOption]:
        nights = (end_date - start_date).days
        if nights <= 0:
            raise TravelProviderError("Amadeus hotel search requires at least one night.")
        if travelers > _MAX_ADULTS:
            raise TravelProviderError(
                f"Amadeus hotel search supports at most {_MAX_ADULTS} adult guests per request."
            )

        async with httpx.AsyncClient(
            base_url=self.base_url,
            timeout=15.0,
            transport=self.transport,
        ) as client:
            token = await self._get_access_token(client)
            headers = {"Authorization": f"Bearer {token}"}
            city_code = await self._resolve_city_code(client, headers, destination)
            hotels_payload = await self._request_json(
                client,
                "GET",
                "/v1/reference-data/locations/hotels/by-city",
                headers=headers,
                params={"cityCode": city_code, "radius": 20, "radiusUnit": "KM"},
                operation="hotel location search",
            )
            hotels = hotels_payload.get("data", [])
            if not isinstance(hotels, list):
                raise TravelProviderError("Amadeus hotel location search returned an invalid result list.")
            hotel_ids = [
                item["hotelId"]
                for item in hotels
                if isinstance(item, dict) and isinstance(item.get("hotelId"), str)
            ][:20]
            if not hotel_ids:
                return []

            offers_payload = await self._request_json(
                client,
                "GET",
                "/v3/shopping/hotel-offers",
                headers=headers,
                params={
                    "hotelIds": ",".join(hotel_ids),
                    "adults": travelers,
                    "checkInDate": start_date.isoformat(),
                    "checkOutDate": end_date.isoformat(),
                    "roomQuantity": 1,
                    "currency": currency,
                },
                operation="hotel availability search",
            )
            offers = offers_payload.get("data", [])
            if not isinstance(offers, list):
                raise TravelProviderError("Amadeus hotel search returned an invalid result list.")
            return [
                self._accommodation_option(item, nights, self.source_type)
                for item in offers
            ]

    @staticmethod
    def _accommodation_option(
        item: Any,
        nights: int,
        source_type: Literal["sandbox", "live"] = "live",
    ) -> AccommodationOption:
        try:
            hotel = item["hotel"]
            offer = item["offers"][0]
            price = offer["price"]
            total = Decimal(str(price["total"]))
            address = hotel.get("address", {})
            location_parts = [
                *address.get("lines", []),
                address.get("cityName"),
                address.get("countryCode"),
            ]
            location = ", ".join(str(part) for part in location_parts if part)
            rating_value = hotel.get("rating")
            rating = float(rating_value) if rating_value is not None else None
            amenities = hotel.get("amenities", [])
            facilities = [str(value) for value in amenities if isinstance(value, str)]
            return AccommodationOption(
                name=hotel["name"],
                location=location or str(hotel.get("cityCode") or "Location not provided"),
                rating=rating,
                price_per_night=(total / Decimal(nights)).quantize(Decimal("0.01")),
                currency=price["currency"],
                facilities=facilities,
                source_type=source_type,
                availability="available_at_search",
            )
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            raise TravelProviderError("Amadeus returned an incomplete hotel offer.") from exc
