from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class StockChangeInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    inventory_id: PositiveInt | None = None
    warehouse_id: PositiveInt | None = None
    product_id: PositiveInt | None = None
    quantity: int = Field(strict=True, gt=0, le=10_000_000)
    reorder_level: int | None = Field(default=None, strict=True, ge=0, le=10_000_000)
    min_stock_level: int | None = Field(default=None, strict=True, ge=0, le=10_000_000)
    reorder_quantity: int | None = Field(default=None, strict=True, gt=0, le=10_000_000)
    reserved_quantity: int | None = Field(default=None, strict=True, ge=0, le=10_000_000)
    reference_id: str | None = Field(default=None, max_length=80)
    idempotency_key: str | None = Field(default=None, max_length=80)
    reason: str | None = Field(default=None, max_length=300)


class StockAdjustmentInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    inventory_id: PositiveInt
    new_quantity: int = Field(strict=True, ge=0, le=10_000_000)
    reserved_quantity: int | None = Field(default=None, strict=True, ge=0, le=10_000_000)
    reorder_level: int | None = Field(default=None, strict=True, ge=0, le=10_000_000)
    reason: str = Field(min_length=3, max_length=300)
    reference_id: str | None = Field(default=None, max_length=80)
    idempotency_key: str | None = Field(default=None, max_length=80)
