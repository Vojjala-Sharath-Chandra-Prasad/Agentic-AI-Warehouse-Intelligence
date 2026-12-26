from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class RejectRequestInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    remarks: str = Field(min_length=3, max_length=500)


class DeliveryLineInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    purchase_request_item_id: PositiveInt
    quantity: int = Field(strict=True, gt=0, le=10_000_000)


class DispatchRequestInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    dispatch_reference: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=300)
    items: list[DeliveryLineInput] | None = Field(default=None, max_length=50)


class ReceiveDeliveryInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    delivery_id: PositiveInt | None = None
    notes: str | None = Field(default=None, max_length=300)
    idempotency_key: str | None = Field(default=None, max_length=80)
    items: list[DeliveryLineInput] | None = Field(default=None, max_length=50)
