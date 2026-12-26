from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    field_validator,
    model_validator,
)

from app.geospatial.locations import CENTRES

Area = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Count = Annotated[int, Field(strict=True, ge=0, le=10_000_000)]


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )


class SiteInput(Input):
    name: str = Field(max_length=160)
    city: str = Field(max_length=500)
    address: str | None = Field(default=None, max_length=255)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default="India", max_length=100)
    latitude: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    google_place_id: str | None = Field(default=None, max_length=255)
    warehouse_type: str | None = Field(default="Ambient", max_length=60)
    monthly_rental_cost_inr: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )
    availability_status: str | None = Field(default=None, max_length=60)
    data_source: str | None = Field(default="application", max_length=60)
    is_demo: bool = False
    capacity: Area
    used: Decimal = Field(ge=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def check_area(self):
        if self.used > self.capacity:
            raise ValueError("Occupied area exceeds capacity.")
        return self


class StockInput(Input):
    facility_id: PositiveInt
    proposal_id: PositiveInt | None = None
    name: str = Field(max_length=120)
    quantity: Count
    reorder: Count


class SupplierInput(Input):
    name: str = Field(max_length=160)
    city: str = Field(max_length=100)
    address: str | None = Field(default=None, max_length=255)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default="India", max_length=100)
    latitude: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    google_place_id: str | None = Field(default=None, max_length=255)
    category: str = Field(max_length=100)


class Requirements(Input):
    service: Literal["Warehouse establishment", "AI location planning"]
    storage: Literal["Ambient", "Cold storage", "Industrial"]
    notes: str = Field(max_length=500)
    city: str = Field(max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default="India", max_length=100)
    latitude: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    google_place_id: str | None = Field(default=None, max_length=255)
    preferred_radius_km: int | None = Field(default=25, ge=1, le=200)
    capacity: Area


class Submission(Requirements):
    provider_id: PositiveInt
    product_category: str = Field(max_length=120)
    expected_units: int = Field(strict=True, gt=0, le=1_000_000_000)
    preferred_budget_inr: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    transport: str = Field(max_length=500)
    instructions: str | None = Field(default=None, max_length=500)


class Candidate(Input):
    facility_id: PositiveInt
    city: str
    freight_km: float = Field(ge=0, le=5000, allow_inf_nan=False)

    @field_validator("city")
    @classmethod
    def known_city(cls, value):
        if value not in CENTRES:
            raise ValueError("Unknown reference city")
        return value


class AnalysisInput(Input):
    origin: str
    candidates: list[Candidate] = Field(min_length=1, max_length=20)
    distance_weight: int = Field(ge=0, le=100, strict=True)
    terms: str = Field(max_length=500)

    @model_validator(mode="after")
    def check_candidates(self):
        if self.origin not in CENTRES or len(
            {item.facility_id for item in self.candidates}
        ) != len(self.candidates):
            raise ValueError("Invalid origin or duplicate facility")
        return self


class ProposalDecision(Input):
    status: Literal["Accepted", "Declined"]


class Intake(Requirements):
    company: str = Field(max_length=160)


class Review(Input):
    status: Literal["Under review", "Approved", "Rejected"]


class ReadThrough(Input):
    through: PositiveInt
