from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TravelStyle(str, Enum):
    budget = "budget"
    balanced = "balanced"
    luxury = "luxury"


class TripPreferences(BaseModel):
    starting_location: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    start_date: date
    end_date: date
    travelers: int = Field(default=1, ge=1, le=20)
    total_budget: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    travel_style: TravelStyle = TravelStyle.balanced
    accommodation_preference: str = Field(default="hotel", max_length=100)
    food_preference: str = Field(default="mixed", max_length=100)
    preferred_activities: list[str] = Field(default_factory=list, max_length=20)
    transportation_preference: str = Field(default="public transport", max_length=100)

    model_config = ConfigDict(str_strip_whitespace=True)

    @model_validator(mode="after")
    def validate_dates(self) -> "TripPreferences":
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        if self.start_date > date.max:
            raise ValueError("Invalid start date")
        return self


class FlightOption(BaseModel):
    provider: str
    airline: str
    flight_number: str
    departure_time: str
    arrival_time: str
    duration: str
    price: Decimal
    currency: str
    source_type: Literal["live", "sandbox", "estimated", "mock"]
    stops: int = 0


class AccommodationOption(BaseModel):
    name: str
    location: str
    rating: float | None = Field(default=None, ge=0, le=5)
    price_per_night: Decimal
    currency: str
    facilities: list[str] = Field(default_factory=list)
    source_type: Literal["live", "sandbox", "estimated", "mock"]
    availability: str | None = None


class ActivityOption(BaseModel):
    day: int = Field(ge=1)
    name: str
    category: str
    estimated_cost: Decimal
    currency: str
    source_type: Literal["live", "estimated", "mock"]
    notes: str = ""


class BudgetBreakdown(BaseModel):
    flights: Decimal
    accommodation: Decimal
    food: Decimal
    activities: Decimal
    local_transport: Decimal
    taxes_and_buffer: Decimal
    total: Decimal
    currency: str
    within_budget: bool
    remaining_budget: Decimal
    recommendations: list[str] = Field(default_factory=list)


class DayItinerary(BaseModel):
    day: int
    date: date
    title: str
    activities: list[ActivityOption]
    meals: list[str] = Field(default_factory=list)
    local_transport: str = ""


class AgentStatus(BaseModel):
    agent: str
    status: Literal["pending", "running", "completed", "failed"]
    message: str


class ItineraryResponse(BaseModel):
    trip_id: str
    preferences: TripPreferences
    flights: list[FlightOption]
    accommodations: list[AccommodationOption]
    activity_plan: list[DayItinerary]
    budget: BudgetBreakdown
    summary: str
    assumptions: list[str]
    agent_status: list[AgentStatus]
