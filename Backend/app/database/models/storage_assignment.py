from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.models.operations import Owned, Record
from app.database.models.user import utc_now


class ProductStorageAssignment(Record, Owned, Base):
    __tablename__ = "product_storage_assignments"
    __table_args__ = (
        CheckConstraint(
            "assigned_quantity > 0 AND assigned_weight_kg >= 0 AND assigned_volume_cm3 >= 0",
            name="ck_storage_assignment_qty",
        ),
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    inventory_id: Mapped[int | None] = mapped_column(ForeignKey("inventory.id"), index=True)
    bin_id: Mapped[int] = mapped_column(ForeignKey("storage_bins.id"), index=True)
    assigned_quantity: Mapped[int]
    assigned_weight_kg: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00")
    )
    assigned_volume_cm3: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), default=Decimal("0.00")
    )
    status: Mapped[str] = mapped_column(String(24), default="Active", index=True)
    assigned_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
