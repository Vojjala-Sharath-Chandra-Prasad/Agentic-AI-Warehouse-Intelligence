from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProductInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    sku: str = Field(max_length=64)
    name: str = Field(max_length=160)
    category: str = Field(max_length=100)
    description: str | None = Field(default=None, max_length=500)
    length_cm: Decimal | None = Field(default=Decimal("10.00"), gt=0, max_digits=10, decimal_places=2)
    width_cm: Decimal | None = Field(default=Decimal("10.00"), gt=0, max_digits=10, decimal_places=2)
    height_cm: Decimal | None = Field(default=Decimal("10.00"), gt=0, max_digits=10, decimal_places=2)
    weight_kg: Decimal | None = Field(default=Decimal("1.00"), gt=0, max_digits=10, decimal_places=2)
    handling_type: Literal["Standard", "Heavy", "Fragile", "Cold", "Hazardous"] = "Standard"
    unit: str = Field(default="Units", max_length=32)
    unit_price_inr: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    status: Literal["Active", "Inactive"] = "Active"


class ProductUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    sku: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, max_length=160)
    category: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    length_cm: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    width_cm: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    height_cm: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    handling_type: Literal["Standard", "Heavy", "Fragile", "Cold", "Hazardous"] | None = None
    unit: str | None = Field(default=None, max_length=32)
    unit_price_inr: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    status: Literal["Active", "Inactive"] | None = None


class SupplierCatalogInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    sku: str = Field(max_length=64)
    product_name: str = Field(max_length=160)
    category: str = Field(default="Packaging", max_length=100)
    unit_price_inr: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    available_quantity: int = Field(strict=True, ge=0, le=10_000_000)
    unit: str = Field(default="Units", max_length=32)
    lead_time_days: int = Field(default=3, strict=True, ge=1, le=365)
    is_available: bool = True


class SupplierCatalogUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1
    )
    product_name: str | None = Field(default=None, max_length=160)
    category: str | None = Field(default=None, max_length=100)
    unit_price_inr: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    available_quantity: int | None = Field(default=None, strict=True, ge=0, le=10_000_000)
    unit: str | None = Field(default=None, max_length=32)
    lead_time_days: int | None = Field(default=None, strict=True, ge=1, le=365)
    is_available: bool | None = None
