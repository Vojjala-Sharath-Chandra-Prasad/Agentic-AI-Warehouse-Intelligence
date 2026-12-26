from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class SlottingWeightsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accessibility: float = Field(default=0.35, ge=0, le=1)
    frequency: float = Field(default=0.30, ge=0, le=1)
    utilization: float = Field(default=0.20, ge=0, le=1)
    convenience: float = Field(default=0.15, ge=0, le=1)


class AbcThresholdsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    a: float = Field(default=0.80, gt=0, lt=1)
    b: float = Field(default=0.95, gt=0, le=1)


class RunSlottingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    warehouse_id: PositiveInt
    weights: SlottingWeightsInput = Field(default_factory=SlottingWeightsInput)
    abc_thresholds: AbcThresholdsInput = Field(default_factory=AbcThresholdsInput)


class RejectRecommendationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    reason: str | None = Field(default=None, max_length=300)


class CompleteMovementTaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    notes: str | None = Field(default=None, max_length=300)
    idempotency_key: str | None = Field(default=None, max_length=80)
