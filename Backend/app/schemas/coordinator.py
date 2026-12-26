from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

Weight = Annotated[int, Field(strict=True, ge=0, le=100)]


class WeightsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    population: Weight = 25
    demand: Weight = 30
    accessibility: Weight = 20
    cost: Weight = 15
    land_suitability: Weight = 10

    @model_validator(mode="after")
    def sum_to_100(self):
        total = (
            self.population
            + self.demand
            + self.accessibility
            + self.cost
            + self.land_suitability
        )
        if total != 100:
            raise ValueError("Weights must total 100%.")
        return self


class CoordinatorRunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: PositiveInt | None = None
    provider_id: PositiveInt | None = None
    weights: WeightsInput = Field(default_factory=WeightsInput)
    preferred_region: str | None = Field(default=None, max_length=100)
    required_capacity_m2: float | None = Field(default=None, gt=0, le=10_000_000)
    preferred_budget_inr: float | None = Field(default=None, gt=0, le=100_000_000_000)
    product_category: str | None = Field(default=None, max_length=120)
    expected_units: int | None = Field(default=None, strict=True, gt=0, le=1_000_000_000)
