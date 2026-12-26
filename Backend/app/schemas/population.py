from pydantic import BaseModel, ConfigDict, Field


class PopulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    radius_km: int = Field(default=30, strict=True, ge=1, le=200)
    source_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
