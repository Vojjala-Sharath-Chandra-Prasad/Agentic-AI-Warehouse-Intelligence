from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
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


class OptimizationRun(Record, Owned, Base):
    __tablename__ = "optimization_runs"
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    layout_id: Mapped[int] = mapped_column(ForeignKey("warehouse_layouts.id"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="Pending", index=True)
    abc_thresholds: Mapped[dict] = mapped_column(JSON, default=dict)
    weights: Mapped[dict] = mapped_column(JSON, default=dict)
    total_products: Mapped[int] = mapped_column(default=0)
    feasible_recommendations: Mapped[int] = mapped_column(default=0)
    unassigned_count: Mapped[int] = mapped_column(default=0)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    ai_explanation: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(String(500))
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]


class SlottingRecommendation(Record, Owned, Base):
    __tablename__ = "slotting_recommendations"
    optimization_run_id: Mapped[int] = mapped_column(
        ForeignKey("optimization_runs.id", ondelete="CASCADE"), index=True
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    inventory_id: Mapped[int | None] = mapped_column(ForeignKey("inventory.id"), index=True)
    abc_class: Mapped[str] = mapped_column(String(8), default="C")
    current_bin_id: Mapped[int | None] = mapped_column(ForeignKey("storage_bins.id"))
    current_location_code: Mapped[str | None] = mapped_column(String(64))
    recommended_bin_id: Mapped[int | None] = mapped_column(ForeignKey("storage_bins.id"))
    recommended_location_code: Mapped[str | None] = mapped_column(String(64))
    recommended_quantity: Mapped[int] = mapped_column(default=0)
    current_picking_distance: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("0.00")
    )
    optimized_picking_distance: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("0.00")
    )
    score: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("0.00"))
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(24), default="Pending", index=True)
    decided_at: Mapped[datetime | None]


class ProductMovementTask(Record, Owned, Base):
    __tablename__ = "product_movement_tasks"
    __table_args__ = (
        UniqueConstraint("owner_id", "idempotency_key", name="uq_movement_idempotency"),
        CheckConstraint("quantity > 0", name="ck_movement_qty"),
    )
    optimization_run_id: Mapped[int] = mapped_column(
        ForeignKey("optimization_runs.id"), index=True
    )
    recommendation_id: Mapped[int] = mapped_column(
        ForeignKey("slotting_recommendations.id"), unique=True
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    inventory_id: Mapped[int | None] = mapped_column(ForeignKey("inventory.id"), index=True)
    from_bin_id: Mapped[int | None] = mapped_column(ForeignKey("storage_bins.id"))
    to_bin_id: Mapped[int] = mapped_column(ForeignKey("storage_bins.id"), index=True)
    quantity: Mapped[int]
    status: Mapped[str] = mapped_column(String(24), default="Pending", index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    completed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    completed_at: Mapped[datetime | None]
    notes: Mapped[str | None] = mapped_column(String(300))


class OptimizationMetric(Record, Owned, Base):
    __tablename__ = "optimization_metrics"
    optimization_run_id: Mapped[int] = mapped_column(
        ForeignKey("optimization_runs.id", ondelete="CASCADE"), unique=True
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    total_locations: Mapped[int] = mapped_column(default=0)
    available_locations: Mapped[int] = mapped_column(default=0)
    occupied_locations: Mapped[int] = mapped_column(default=0)
    current_utilization_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), default=Decimal("0.00")
    )
    proposed_utilization_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), default=Decimal("0.00")
    )
    current_picking_distance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00")
    )
    proposed_picking_distance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00")
    )
    distance_improvement_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), default=Decimal("0.00")
    )
    confirmed_distance_saved: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00")
    )
    relocated_products: Mapped[int] = mapped_column(default=0)
    unassigned_products: Mapped[int] = mapped_column(default=0)
    feasible_recommendations: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
