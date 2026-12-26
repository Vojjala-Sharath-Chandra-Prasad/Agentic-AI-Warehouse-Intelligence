from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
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


class StorageBin(Record, Owned, Base):
    __tablename__ = "storage_bins"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "location_code", name="uq_bin_warehouse_code"),
        CheckConstraint(
            "length_cm > 0 AND width_cm > 0 AND height_cm > 0 "
            "AND max_weight_kg > 0 AND max_volume_cm3 > 0 "
            "AND occupied_quantity >= 0 AND occupied_weight_kg >= 0 AND occupied_volume_cm3 >= 0",
            name="ck_storage_bin_capacity",
        ),
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    layout_id: Mapped[int] = mapped_column(ForeignKey("warehouse_layouts.id"), index=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("warehouse_zones.id"), index=True)
    aisle_id: Mapped[int] = mapped_column(ForeignKey("warehouse_aisles.id"), index=True)
    rack_id: Mapped[int] = mapped_column(ForeignKey("warehouse_racks.id"), index=True)
    shelf_id: Mapped[int] = mapped_column(
        ForeignKey("rack_shelves.id", ondelete="CASCADE"), index=True
    )
    bin_code: Mapped[str] = mapped_column(String(24))
    location_code: Mapped[str] = mapped_column(String(64), index=True)
    length_cm: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    width_cm: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    height_cm: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    max_weight_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    max_volume_cm3: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    occupied_quantity: Mapped[int] = mapped_column(default=0)
    occupied_weight_kg: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00")
    )
    occupied_volume_cm3: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), default=Decimal("0.00")
    )
    x_coord: Mapped[int]
    y_coord: Mapped[int]
    z_coord: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("0.00"))
    access_x: Mapped[int]
    access_y: Mapped[int]
    storage_type: Mapped[str] = mapped_column(String(40), default="Standard")
    status: Mapped[str] = mapped_column(String(24), default="Available", index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
    version: Mapped[int] = mapped_column(default=1)
