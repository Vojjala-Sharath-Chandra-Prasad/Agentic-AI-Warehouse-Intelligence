from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class LayoutCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    name: str = Field(default="Primary Floor Layout", max_length=140)
    length_m: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    width_m: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    height_m: Decimal = Field(default=Decimal("8.00"), gt=0, max_digits=10, decimal_places=2)
    grid_rows: int = Field(default=16, strict=True, ge=4, le=80)
    grid_cols: int = Field(default=24, strict=True, ge=4, le=80)
    receiving_x: int = Field(default=0, strict=True, ge=0)
    receiving_y: int = Field(default=0, strict=True, ge=0)
    dispatch_x: int = Field(default=0, strict=True, ge=0)
    dispatch_y: int = Field(default=15, strict=True, ge=0)
    blocked_cells: list[list[int]] = Field(default_factory=list)
    walkable_paths: list[list[int]] = Field(default_factory=list)


class LayoutUpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    name: str | None = Field(default=None, max_length=140)
    length_m: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    width_m: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    height_m: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    receiving_x: int | None = Field(default=None, strict=True, ge=0)
    receiving_y: int | None = Field(default=None, strict=True, ge=0)
    dispatch_x: int | None = Field(default=None, strict=True, ge=0)
    dispatch_y: int | None = Field(default=None, strict=True, ge=0)
    blocked_cells: list[list[int]] | None = None
    walkable_paths: list[list[int]] | None = None
    status: Literal["Active", "Draft", "Archived"] | None = None


class ZoneInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    layout_id: PositiveInt | None = None
    code: str = Field(max_length=16)
    name: str = Field(max_length=120)
    zone_type: Literal["Standard", "Heavy", "Fragile", "Cold", "Hazardous", "Fast-Moving"] = "Standard"
    x_start: int = Field(strict=True, ge=0)
    y_start: int = Field(strict=True, ge=0)
    x_end: int = Field(strict=True, ge=0)
    y_end: int = Field(strict=True, ge=0)
    color_hex: str = Field(default="#10b981", max_length=16)


class AisleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    zone_id: PositiveInt
    code: str = Field(max_length=24)
    name: str = Field(max_length=120)
    x_start: int = Field(strict=True, ge=0)
    y_start: int = Field(strict=True, ge=0)
    x_end: int = Field(strict=True, ge=0)
    y_end: int = Field(strict=True, ge=0)
    width_m: Decimal = Field(default=Decimal("2.50"), gt=0, max_digits=8, decimal_places=2)
    is_walkable: bool = True


class RackInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    aisle_id: PositiveInt
    code: str = Field(max_length=24)
    x_coord: int = Field(strict=True, ge=0)
    y_coord: int = Field(strict=True, ge=0)
    max_weight_kg: Decimal = Field(default=Decimal("2000.00"), gt=0, max_digits=12, decimal_places=2)
    allowed_storage_type: Literal["Standard", "Heavy", "Fragile", "Cold", "Hazardous", "Fast-Moving"] = "Standard"


class ShelfInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    rack_id: PositiveInt
    code: str = Field(max_length=24)
    level_number: int = Field(default=1, strict=True, ge=1, le=20)
    z_coord_m: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=8, decimal_places=2)
    max_weight_kg: Decimal = Field(default=Decimal("500.00"), gt=0, max_digits=12, decimal_places=2)
    height_cm: Decimal = Field(default=Decimal("120.00"), gt=0, max_digits=10, decimal_places=2)


class StorageBinCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    shelf_id: PositiveInt
    bin_code: str = Field(max_length=24)
    length_cm: Decimal = Field(default=Decimal("120.00"), gt=0, max_digits=10, decimal_places=2)
    width_cm: Decimal = Field(default=Decimal("100.00"), gt=0, max_digits=10, decimal_places=2)
    height_cm: Decimal = Field(default=Decimal("100.00"), gt=0, max_digits=10, decimal_places=2)
    max_weight_kg: Decimal = Field(default=Decimal("500.00"), gt=0, max_digits=12, decimal_places=2)
    storage_type: Literal["Standard", "Heavy", "Fragile", "Cold", "Hazardous", "Fast-Moving"] = "Standard"
    x_coord: int | None = Field(default=None, strict=True, ge=0)
    y_coord: int | None = Field(default=None, strict=True, ge=0)
    access_x: int | None = Field(default=None, strict=True, ge=0)
    access_y: int | None = Field(default=None, strict=True, ge=0)
    status: Literal["Available", "Blocked", "Maintenance"] = "Available"


class StorageBinUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    length_cm: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    width_cm: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    height_cm: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    max_weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    storage_type: Literal["Standard", "Heavy", "Fragile", "Cold", "Hazardous", "Fast-Moving"] | None = None
    status: Literal["Available", "Occupied", "Full", "Blocked", "Maintenance"] | None = None


class StorageAssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    product_id: PositiveInt
    inventory_id: PositiveInt | None = None
    bin_id: PositiveInt
    assigned_quantity: int = Field(strict=True, gt=0, le=10_000_000)
