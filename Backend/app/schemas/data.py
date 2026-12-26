from datetime import date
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

# Planning, forecasting and the geographic map still consume bulk reference inputs.
ManagedDataset = Literal["geographic", "orders", "land", "warehouses", "inventory"]
ReferenceDataset = Literal["population", "customers", "roads", "products"]
DatasetKey = ManagedDataset | ReferenceDataset

CoordLat = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
CoordLon = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Area = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Score = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]


class DataInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )


class GeographicInput(DataInput):
    region_code: str = Field(max_length=40)
    region_name: str = Field(max_length=160)
    region_type: Literal[
        "Geographic region", "Candidate location", "Logistics hub", "Industrial zone"
    ] = "Geographic region"
    city: str = Field(max_length=120)
    address: str | None = Field(default=None, max_length=255)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=30)
    country: str | None = Field(default=None, max_length=120)
    latitude: CoordLat
    longitude: CoordLon
    google_place_id: str | None = Field(default=None, max_length=255)
    data_source: str | None = Field(default=None, max_length=60)
    is_demo: bool = False
    area_km2: float | None = Field(default=None, gt=0, le=1_000_000, allow_inf_nan=False)
    connectivity_score: Score | None = None
    geometry: dict | None = None
    notes: str | None = Field(default=None, max_length=500)


class PopulationInput(DataInput):
    area_name: str = Field(max_length=160)
    city: str = Field(max_length=120)
    population: int = Field(ge=0, le=500_000_000)
    density_per_km2: float = Field(ge=0, le=500_000, allow_inf_nan=False)
    growth_rate_pct: float = Field(default=0, ge=-50, le=100, allow_inf_nan=False)
    demand_index: Score | None = None
    latitude: CoordLat
    longitude: CoordLon


class CustomerInput(DataInput):
    data_source: str | None = Field(default=None, max_length=60)
    is_demo: bool = False
    customer_id: str = Field(max_length=40)
    customer_name: str = Field(max_length=160)
    customer_location: str = Field(max_length=240)
    segment: Literal["Retail", "Enterprise", "Distributor", "E-commerce"] = "Retail"
    order_frequency: int = Field(default=0, ge=0, le=100_000)
    latitude: CoordLat | None = None
    longitude: CoordLon | None = None


class OrderHistoryInput(DataInput):
    order_id: str = Field(max_length=40)
    customer_id: str = Field(max_length=40)
    customer_location: str = Field(max_length=240)
    product: str = Field(max_length=160)
    quantity: int = Field(gt=0, le=10_000_000)
    order_date: date
    delivery_location: str = Field(max_length=240)
    status: Literal["Delivered", "In transit", "Pending", "Cancelled"] = "Delivered"


class RoadInput(DataInput):
    road_name: str = Field(max_length=160)
    road_type: Literal[
        "National Highway", "Expressway", "State Highway", "Arterial Freight Road"
    ] = "National Highway"
    corridor: str = Field(max_length=200)
    city: str = Field(max_length=120)
    lanes: int = Field(default=4, ge=1, le=20)
    freight_access_score: Score = 75
    start_lat: CoordLat
    start_lon: CoordLon
    end_lat: CoordLat
    end_lon: CoordLon
    geometry: dict | None = None


class LandCostInput(DataInput):
    site_code: str = Field(max_length=40)
    land_location: str = Field(max_length=240)
    address: str | None = Field(default=None, max_length=255)
    city: str = Field(max_length=120)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=30)
    country: str | None = Field(default=None, max_length=120)
    available_area_m2: Area
    land_cost_inr_sqm: Money
    rental_cost_inr_sqm_month: Money
    zoning: Literal["Industrial", "Logistics Park", "Commercial", "SEZ"] = "Industrial"
    latitude: CoordLat | None = None
    longitude: CoordLon | None = None
    google_place_id: str | None = Field(default=None, max_length=255)
    data_source: str | None = Field(default=None, max_length=60)
    is_demo: bool = False


class ProductInput(DataInput):
    sku: str = Field(max_length=40)
    product_name: str = Field(max_length=160)
    category: str = Field(max_length=100)
    unit_price_inr: Money
    weight_kg: float = Field(default=1, ge=0, le=100_000, allow_inf_nan=False)
    volume_m3: float = Field(default=0.1, ge=0, le=10_000, allow_inf_nan=False)
    storage_type: Literal["Ambient", "Cold storage", "Hazardous", "Industrial"] = (
        "Ambient"
    )


class WarehouseDataInput(DataInput):
    name: str = Field(max_length=160)
    city: str = Field(max_length=500)
    address: str | None = Field(default=None, max_length=255)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=30)
    country: str | None = Field(default=None, max_length=120)
    latitude: CoordLat | None = None
    longitude: CoordLon | None = None
    google_place_id: str | None = Field(default=None, max_length=255)
    warehouse_type: str | None = Field(default=None, max_length=80)
    monthly_rental_cost_inr: Money | None = None
    availability_status: str | None = Field(default=None, max_length=60)
    data_source: str | None = Field(default=None, max_length=60)
    is_demo: bool = False
    capacity: Area
    used: Decimal = Field(default=Decimal(0), ge=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def check_area(self):
        if self.used > self.capacity:
            raise ValueError("Occupied area exceeds warehouse capacity.")
        return self


class InventoryDataInput(DataInput):
    name: str = Field(max_length=120)
    facility_id: PositiveInt | None = None
    warehouse_name: str | None = Field(default=None, max_length=160)
    quantity: int = Field(ge=0, le=10_000_000)
    reorder: int = Field(default=0, ge=0, le=10_000_000)

    @field_validator("warehouse_name", mode="before")
    @classmethod
    def clean_warehouse_name(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def check_facility(self):
        if self.facility_id is None and not self.warehouse_name:
            raise ValueError("Specify a warehouse.")
        return self


class ImportCommit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=1, le=5_242_880)
    rows: list[dict] = Field(min_length=1, max_length=1000)


SCHEMAS: dict[DatasetKey, type[BaseModel]] = {
    "geographic": GeographicInput,
    "population": PopulationInput,
    "customers": CustomerInput,
    "orders": OrderHistoryInput,
    "roads": RoadInput,
    "land": LandCostInput,
    "warehouses": WarehouseDataInput,
    "products": ProductInput,
    "inventory": InventoryDataInput,
}
