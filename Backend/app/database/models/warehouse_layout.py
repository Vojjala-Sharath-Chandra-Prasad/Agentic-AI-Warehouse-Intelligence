from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.models.operations import Owned, Record
from app.database.models.user import utc_now


class WarehouseLayout(Record, Owned, Base):
    __tablename__ = "warehouse_layouts"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "layout_version", name="uq_layout_warehouse_version"),
        CheckConstraint(
            "length_m > 0 AND width_m > 0 AND height_m > 0 AND grid_rows > 0 AND grid_cols > 0",
            name="ck_layout_dims",
        ),
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    layout_version: Mapped[int] = mapped_column(default=1)
    name: Mapped[str] = mapped_column(String(140), default="Primary Floor Layout")
    length_m: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    width_m: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    height_m: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    total_floor_area_m2: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    grid_rows: Mapped[int] = mapped_column(default=16)
    grid_cols: Mapped[int] = mapped_column(default=24)
    receiving_x: Mapped[int] = mapped_column(default=0)
    receiving_y: Mapped[int] = mapped_column(default=0)
    dispatch_x: Mapped[int] = mapped_column(default=0)
    dispatch_y: Mapped[int] = mapped_column(default=15)
    blocked_cells: Mapped[list] = mapped_column(JSON, default=list)
    walkable_paths: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="Active", index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)


class WarehouseZone(Record, Owned, Base):
    __tablename__ = "warehouse_zones"
    __table_args__ = (
        UniqueConstraint("layout_id", "code", name="uq_zone_layout_code"),
        CheckConstraint("x_start >= 0 AND y_start >= 0 AND x_end >= x_start AND y_end >= y_start", name="ck_zone_bounds"),
    )
    layout_id: Mapped[int] = mapped_column(
        ForeignKey("warehouse_layouts.id", ondelete="CASCADE"), index=True
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(120))
    zone_type: Mapped[str] = mapped_column(String(40), default="Standard")
    x_start: Mapped[int]
    y_start: Mapped[int]
    x_end: Mapped[int]
    y_end: Mapped[int]
    color_hex: Mapped[str] = mapped_column(String(16), default="#10b981")


class WarehouseAisle(Record, Owned, Base):
    __tablename__ = "warehouse_aisles"
    __table_args__ = (
        UniqueConstraint("zone_id", "code", name="uq_aisle_zone_code"),
    )
    zone_id: Mapped[int] = mapped_column(
        ForeignKey("warehouse_zones.id", ondelete="CASCADE"), index=True
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    code: Mapped[str] = mapped_column(String(24))
    name: Mapped[str] = mapped_column(String(120))
    x_start: Mapped[int]
    y_start: Mapped[int]
    x_end: Mapped[int]
    y_end: Mapped[int]
    width_m: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("2.50"))
    is_walkable: Mapped[bool] = mapped_column(Boolean, default=True)


class WarehouseRack(Record, Owned, Base):
    __tablename__ = "warehouse_racks"
    __table_args__ = (
        UniqueConstraint("aisle_id", "code", name="uq_rack_aisle_code"),
        CheckConstraint("max_weight_kg > 0", name="ck_rack_weight"),
    )
    aisle_id: Mapped[int] = mapped_column(
        ForeignKey("warehouse_aisles.id", ondelete="CASCADE"), index=True
    )
    zone_id: Mapped[int] = mapped_column(ForeignKey("warehouse_zones.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    code: Mapped[str] = mapped_column(String(24))
    x_coord: Mapped[int]
    y_coord: Mapped[int]
    max_weight_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("2000.00"))
    allowed_storage_type: Mapped[str] = mapped_column(String(40), default="Standard")
    status: Mapped[str] = mapped_column(String(24), default="Active")


class RackShelf(Record, Owned, Base):
    __tablename__ = "rack_shelves"
    __table_args__ = (
        UniqueConstraint("rack_id", "code", name="uq_shelf_rack_code"),
        CheckConstraint("level_number >= 1 AND max_weight_kg > 0 AND height_cm > 0", name="ck_shelf_vals"),
    )
    rack_id: Mapped[int] = mapped_column(
        ForeignKey("warehouse_racks.id", ondelete="CASCADE"), index=True
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    code: Mapped[str] = mapped_column(String(24))
    level_number: Mapped[int] = mapped_column(default=1)
    z_coord_m: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("0.00"))
    max_weight_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("500.00"))
    height_cm: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("120.00"))
