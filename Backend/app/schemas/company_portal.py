from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator


class CompanyInventoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    facility_id: PositiveInt
    product_name: str = Field(min_length=2, max_length=120)
    sku: str | None = Field(default=None, max_length=40)
    category: str = Field(default="General", min_length=2, max_length=100)
    quantity: int = Field(ge=0, le=10_000_000)
    reserved_quantity: int = Field(default=0, ge=0, le=10_000_000)
    min_stock_level: int = Field(default=10, ge=0, le=10_000_000)
    reorder_level: int = Field(default=20, ge=0, le=10_000_000)
    reorder_quantity: int = Field(default=50, ge=1, le=10_000_000)

    @model_validator(mode="after")
    def check_reserved(self):
        if self.reserved_quantity > self.quantity:
            raise ValueError("Reserved quantity cannot exceed quantity on hand.")
        return self


class CompanyInventoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    quantity: int | None = Field(default=None, ge=0, le=10_000_000)
    reserved_quantity: int | None = Field(default=None, ge=0, le=10_000_000)
    min_stock_level: int | None = Field(default=None, ge=0, le=10_000_000)
    reorder_level: int | None = Field(default=None, ge=0, le=10_000_000)
    reorder_quantity: int | None = Field(default=None, ge=1, le=10_000_000)
    reason: str | None = Field(default=None, max_length=200)


class CompanySupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=160)
    city: str = Field(min_length=2, max_length=100)
    address: str | None = Field(default=None, max_length=255)
    category: str = Field(min_length=2, max_length=100)


class CompanySupplierUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=2, max_length=160)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    address: str | None = Field(default=None, max_length=255)
    category: str | None = Field(default=None, min_length=2, max_length=100)


class CompanyPurchaseRequestItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product_name: str = Field(min_length=1, max_length=160)
    sku: str | None = Field(default=None, max_length=64)
    catalog_item_id: PositiveInt | None = None
    inventory_id: PositiveInt | None = None
    quantity: int = Field(ge=1, le=1_000_000)
    unit_price_inr: float = Field(default=0.0, ge=0, le=100_000_000)


class CompanyPurchaseRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    warehouse_id: PositiveInt
    supplier_profile_id: PositiveInt
    expected_delivery_date: str | None = None
    remarks: str | None = Field(default=None, max_length=500)
    items: list[CompanyPurchaseRequestItemInput] = Field(min_length=1, max_length=50)
