from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.schemas.trip import TripPreferences


def valid_trip() -> TripPreferences:
    today = date.today()
    return TripPreferences(
        starting_location="Delhi",
        destination="Jaipur",
        start_date=today,
        end_date=today + timedelta(days=3),
        travelers=2,
        total_budget="60000",
        currency="INR",
    )


def test_valid_trip_schema():
    trip = valid_trip()
    assert trip.travelers == 2
    assert trip.end_date > trip.start_date


def test_reversed_dates_are_rejected():
    today = date.today()
    with pytest.raises(ValidationError):
        TripPreferences(
            starting_location="Delhi",
            destination="Jaipur",
            start_date=today,
            end_date=today - timedelta(days=1),
            travelers=1,
            total_budget="10000",
        )


def test_same_day_stays_are_rejected():
    today = date.today()
    with pytest.raises(ValidationError, match="end_date must be after start_date"):
        TripPreferences(
            starting_location="Delhi",
            destination="Jaipur",
            start_date=today,
            end_date=today,
            travelers=1,
            total_budget="10000",
        )
